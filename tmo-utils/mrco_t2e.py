import os
import numpy as np
import pickle
import h5py
import scipy

class MRCOT2E():
    """
    Class for MRCO conversion from ToF spectra to kinetic energy (KE) spectra.
    Units: ToF in sec, KE in eV
    All KE specified and reported are after the retardation, if any.
    """
    
    _DEFAULT_CALIB = os.path.join(os.path.dirname(__file__), 'calibration', 'mrco_calib_tmox101_205-213_simon_t0.h5')

    def __init__(self, tof_bins, Espec, alpha_path=None, t0_path=None):
        if alpha_path is None:
            alpha_path = self._DEFAULT_CALIB
        if t0_path is None:
            t0_path = self._DEFAULT_CALIB
        """
        Initializes the MRCOT2E instance.
        
        Parameters:
        - tof_bins:np.1darray (left) Edge of ToF bins that the data is discretized along, in unit of sec
        - Espec:list = [minimum KE, maximum KE, number of bins].
        - alpha_path: Path to the calibration pickle file containing alpha values for ToF conversion.
        """
        
        self.param_dict = {}
        self.OM_dict = {}
        self.tof_bins = tof_bins

        #Make Linear KE axis
        Emin, Emax, nbins = Espec
        self.Estep = (Emax-Emin) / nbins;
        self.E_bins = np.arange(Emin, Emax, self.Estep) # Left edges of the KE bins

        # Load calibration data
        self.alpha_path = alpha_path
        with h5py.File(self.alpha_path, 'r') as hf:
            self.v_r = np.array(hf.get('v_r'))
            self.alphas = {}
            self.v_r = {}
            for key in hf['tof_angs'].keys():
                self.alphas[int(key)] = np.array(hf['tof_angs'][key]['alphas'])
                self.v_r[int(key)] = np.array(hf['tof_angs'][key]['v_r'])


        # Load t0 data
        with h5py.File(t0_path, 'r') as hf:
            t0s_array = np.array(hf.get('t0s'))
            angs_array = np.array(hf.get('angles'))

        self.t0s = {}
        for t0, ang in zip(t0s_array, angs_array):
            self.t0s[ang] = t0


    def updateParam(self, v_ret, ang):
        """
        Updates conversion constants for a specific retarding voltage and angle.
        
        Parameters:
        - v_ret: Retarding voltage for the calibration.
        - ang: Angle of the ToF.
        
        Raises:
        - Exception: If `v_ret` is outside the calibration range.
        """
        
        if v_ret < self.v_r[ang][0] or v_ret > self.v_r[ang][-1]:
            raise Exception('v_ret must be within the range of the calibration scan')

        interp_func = scipy.interpolate.interp1d(self.v_r[ang], self.alphas[ang], axis=0)
        alpha = interp_func(v_ret)

        if len(alpha.shape) < 1:
            self.param_dict[(v_ret, ang)] = np.concatenate((np.array([self.t0s[ang]]), np.array([alpha])))
        else:
            self.param_dict[(v_ret, ang)] = np.concatenate((np.array([self.t0s[ang]]), alpha))

    def updateOM(self, v_ret, ang):
        """
        Updates or calculates the overlap matrix (OM) for a specific retarding voltage and angle.
        
        Parameters:
        - v_ret: Retarding voltage for calibration.
        - ang: Angle of the ToF.
        
        Raises:
        - Exception: If parameter array is of insufficient length.
        """

        # Step 1: convert ToF values to corresponding KE values
        Eng = self.tofax2E(self.tof_bins, v_ret, ang)
        
        # Step 2: calc Overlap Matrix
        OM = np.zeros( (self.nEbin, np.shape(Eng)[0]) );

        dE2 = -np.diff(Eng) #size of time bins in energy
        for ind1 in np.arange(0, self.nEbin-1):
            dE = np.minimum( np.ones_like(dE2) * self.E_bins[ind1+1], Eng[:-1] ) - np.maximum( np.ones_like(dE2) * self.E_bins[ind1], Eng[1:] )
            dE[dE<0] = 0
            #OM = dE/dE2
            np.divide(dE, dE2, out=OM[ind1,:-1], where=((dE2!=0)) )

        self.OM_dict[(v_ret, ang)] = OM
        return OM

    def T2E(self, tcounts, v_ret, ang):
        """
        Converts ToF histogram to KE histogram.
        
        Parameters:
        - tcounts: Array of histogram counts for ToF bins.
        - v_ret: Retarding voltage for the calibration.
        - ang: Angle of the ToF.
        
        Returns:
        - Energy_shifted: Energy axis adjusted by half-step for accuracy.
        - Counts: Energy spectrum generated from ToF data.
        """
        # 1. Look up the Overlap Matrix
        if (v_ret, ang) not in self.OM_dict.keys():
            self.updateOM(v_ret, ang)
        OM = self.OM_dict[(v_ret, ang)]

        # 2. Convert the ToF hist to KE hist using the OM
        nt_bins = np.shape(self.tof_bins)[0]
        # for historical reasons, we return the bin-center KE along with the KE histogram
        Energy_bincenter = self.E_bins + self.Estep/2;
        if (np.ndim(tcounts) == 1): # This can be an early return
            Counts = np.dot(OM, np.roll(tcounts,-1))
            return Energy_bincenter, Counts
        elif (np.ndim(tcounts) == 2): 
            # Case 2a. Each column in tcounts is one ToF-histogram
            if (nt_bins == np.shape(tcounts)[0]): 
                tmp = np.roll(tcounts, -1, axis=0)
                Counts = (OM.dot(tmp)).T
            # Case 2b. Each column in tcounts is one ToF-histogram
            elif (nt_bins == np.shape(tcounts)[1]):
                tmp = np.roll(tcounts, -1, axis=1)
                Counts = tmp.dot(OM.T)
            else:
                raise ValueError(f"Neither dim of tcounts.shape={tcounts.shape} matches with axis1 of OM {OM.shape[1]}")
            return Energy_bincenter, Counts
        raise ValueError(f"tcounts.ndim={tcounts.ndim} is too large. Must be <=2.")

    def tofax2E(self, tof_vals, v_ret, ang):
        '''
        Convert ToF in us to Kinetic Energy (after retardation) in eV.
        This is the property-to-property conversion, NOT the histogram-to-histogram conversion, so NO Jacobian is involved in this function.
        1. Look up the parameters from self.param_dict
        2. Calculate E = A0 + A1 / (tof-t0)^2 + ...
        
        tof_vals:[float|np.ndarray] ToF values
        v_ret: retardation voltage 
        ang: angle of the ToF
        '''
        # Step 1: Look up the parameters from self.param_dict
        if (v_ret, ang) not in self.param_dict.keys():
            self.updateParam(v_ret, ang)
        param = self.param_dict[(v_ret, ang)]

        # Step 2:  Calculate E = A0 + A1 / (tof-t0)^2 + ...
        num_param = np.shape(param)[0]
        if (num_param > 2): 
            A = param[1:]
        elif (num_param == 2):
            A = np.array([0, param[1]])
        else:
            raise ValueError(f"len(parameter) must be at least 2, but only {num_param} is in param={param}")
        
        t0 = param[0]

        x = np.zeros_like(tof_vals)
        np.divide(1, (tof_vals-t0)**2, out=x, 
                  where=(tof_vals>t0))
        # x = 1 / ((tof_vals-t0)**2)
        # x[tof_vals<=t0] = 0
        # The following line performs the evaluation of polynomial
        E_vals = np.polyval(A[::-1], x)
        return E_vals

    @property
    def Energy(self):
        return self.E_bins

    @property
    def nEbin(self):
        return np.shape(self.E_bins)[0]

    @property
    def tof_bin_ext(self):
        t_last = self.tof_bins[-1]*2 - self.tof_bins[-2]
        return np.append(self.tof_bins, t_last)

class MRCOT2P(MRCOT2E):
    E_AU = 27.2114 # eV
    def __init__(self, tof_bins, Pspec, v_ret, alpha_path, t0_path=None, extended_tbins=False):
        Espec = [Pspec[0]**2/2 * self.E_AU - v_ret, 
                 Pspec[1]**2/2 * self.E_AU - v_ret, 
                 Pspec[2]]
        MRCOT2E.__init__(self, tof_bins, Espec, alpha_path=alpha_path, t0_path=t0_path)
        self.v_ret = v_ret
        # del self.E_bins
        self.dP = abs(Pspec[0]- Pspec[1]) / Pspec[2]
        self.P_bins = Pspec[0] + np.arange(self.nEbin) * self.dP
        self.__P_bins_ext = Pspec[0] + np.arange(self.nEbin+1) * self.dP

    def updateOM(self, v_ret, ang):
        """
        Updates or calculates the overlap matrix (OM) for a specific retarding voltage and angle.
        
        Parameters:
        - v_ret: Retarding voltage for calibration.
        - ang: Angle of the ToF.
        
        Raises:
        - Exception: If parameter array is of insufficient length.
        """

        # Step 1: convert ToF values to corresponding momentum values
        tofbins = self.tof_bins
        if np.ndim(tofbins) > 2:
            raise RuntimeError("Make sure Attr tof_bins is <=2-dim")
        elif np.ndim(tofbins) == 2:
            if ang not in self.angles:
                raise RuntimeError(f"Cannot find port {ang} among self._ports = {self._ports}")
            pp = self._ports.index(ang)
            tofbins = tofbins[pp, :]
        # momentum values corresponding to the ToF values
        momenta_au = self.tof_vals_2_Pvals(tofbins, ang, v_ret)
        
        # Step 2: calc Overlap Matrix that manages ToF_hist -> P_hist conversion
        OM = np.zeros( (self.nEbin, np.shape(momenta_au)[0]) );

        dP2 = -np.diff(momenta_au) #size of time bins in energy
        for ind1 in np.arange(0, self.nEbin):
            dP = np.minimum( np.ones_like(dP2) * self.__P_bins_ext[ind1+1], momenta_au[:-1] ) - np.maximum( np.ones_like(dP2) * self.__P_bins_ext[ind1], momenta_au[1:] )
            dP[dP<0] = 0
            #OM = dE/dP2
            np.divide(dP, dP2, out=OM[ind1,:-1], where=((dP2!=0)) )

        self.OM_dict[(v_ret, ang)] = OM
        return OM

    def tof_vals_2_Pvals(self, tof_vals, ang, v_ret):
        ke_postret_eV = self.tofax2E(tof_vals, v_ret, ang)
        momenta_au = np.sqrt(2*(ke_postret_eV) / self.E_AU) # Switched to convention that this is e- KE at IP
        return momenta_au
        
    def T2P(self, tcounts, v_ret, ang):
        Eax, Pcounts = MRCOT2E.T2E(self, tcounts, v_ret, ang)
        Pax = self.P_bins + self.dP/2
        return Pax, Pcounts

    def T2E(self, tcounts, v_ret, ang):
        raise NotImplementedError("Don't use class MRCOT2P for T2E conversion. The Overlap matrices are for ToFhist->Phist.")



class MRCOT2E_RVfix(MRCOT2E):
    """
    Child class of MRCOT2E, inheriting __init__ from MRCOT2E 
    Fixing the retardation allows us to narrow down the tof bins of interest.
    This improves the efficiency of single-shot rebinning.
    """
    def fix_Vret(self, ret_volts, ports=None):
        raise NotImplementedError("MRCOT2E_RVfix has been depricated.")
        """
        ret_volts:[list|float|int] retardation voltages of each port
        ports:list     corresponding ports. 
              By default this is np.linspace(0, 360, 16, endpoint=False).astype(int)
        """
        if ports is None:
            ports = np.linspace(0, 360, 16, endpoint=False).astype(int)
        if not hasattr(ret_volts, '__len__'):
            ret_volts = np.ones(len(ports)) * ret_volts
        isort = np.argsort(ports)
        self._port2Vret = {ports[i]:ret_volts[i] for i in isort}
        for ang, v_ret in self._port2Vret.items():
            self.updateOM(v_ret, ang)
        return

    def narrow_down_ToF(self):
        raise NotImplementedError("MRCOT2E_RVfix has been depricated.")
        """
        Given the KE range (self.E_bins), each ToF has their own corresponding ToF range. This function takes the union of those ToF ranges and crop down self.tof_bins and OMs 
        """
        assert hasattr(self, "_port2Vret"), "retardation must be fixed with method fix_Vret"
        # 1. identify the union ToF range
        nonzero_contribution = False
        for ang, v_ret in self._port2Vret.items():
            OM = self.OM_dict[(v_ret, ang)]
            nzc = (OM.sum(axis=0) > 0)
            nonzero_contribution = nonzero_contribution | nzc
        tslc = np.where(nonzero_contribution)[0]
        tslc = slice(tslc[0], tslc[-1]+1)
        # 2. slice
        for ang, v_ret in self._port2Vret.items():
            self.OM_dict[(v_ret, ang)] = self.OM_dict[(v_ret, ang)][:,tslc]
        self.tof_bins = self.tof_bins[tslc]

    # def histogram_tof(self, tof_hits):
    #     tof_hist, _ = np.histogram(tof_hits, self.tof_bin_ext)
    #     return tof_hist
    
    def histogram_E(self, port, tof_hits):
        raise NotImplementedError("MRCOT2E_RVfix has been depricated.")
        tof_histogram, _ = np.histogram(tof_hits, self.tof_bin_ext)
        v_ret = self._port2Vret[port]
        Eax, E_hist = self.T2E(tof_histogram, v_ret, port)
        return E_hist

    def allportsT2E(self, arr, port_dim:int, tof_dim:int):
        raise NotImplementedError("MRCOT2E_RVfix has been depricated.")
        """
        Apply port-dependent Overlap matrices to the specified ToF dimension
        """
        assert isinstance(port_dim, int) and port_dim>=0, "port_dim must be a >=0 int"
        assert isinstance(tof_dim, int) and tof_dim>=0, "tof_dim must be a >=0 int"
        out_shape = list(arr.shape)
        out_shape[tof_dim] = self.nEbin
        out = np.zeros(tuple(out_shape))
        idx = np.index_exp[:]*(arr.ndim)
        tpose_order = [np.arange(tof_dim), [arr.ndim-1], np.arange(tof_dim, arr.ndim-1)]
        tpose_order = tuple(np.concatenate(tpose_order))
        # print(tpose_order)
        for p, (port, v_ret) in enumerate(self._port2Vret.items()):
            # Step 1: build the index pointing to this port
            slcp = idx[:port_dim]+(slice(p,p+1),)+idx[port_dim+1:]
            # Step 2: look up the OM of this port
            OM = self.OM_dict[(v_ret, port)] #(n_out, n_in)
            # Step 3: slice the input array
            arp = arr[slcp]
            # Step 4: apply the OM to the ToF dimension
            tmp = np.tensordot(arp, OM, axes=([tof_dim],[1]))
            tmp = tmp.transpose(tpose_order)
            # Step 5: write into the output
            out[slcp] = tmp
        return out
        
    @property
    def tofmat_shape(self):
        raise NotImplementedError("MRCOT2E_RVfix has been depricated.")
        return (len(self._port2Vret), self.tof_bins.size)


#CLASS WARFARE!!  ET made a method-based calibration to match better with mbes T2e


    
def calc_overlap(tof,param,Espec):
    """
    [Energy, Counts, E(tof)]=T2E(tof,tcounts,[t_prompt,A],[Emin,Emax,nbins])
    tof is the list of time of flight bins. 
    tcounts is the histogram of time bins.
    tof and t_prompt must be in same units.  
    A is the conversion from time units to energy units 
    E(tof) = A(1) + A(2)/(tof-t_prompt)^2 + A(3)/(tof-t_prompt)^4 + ...
    if A is not given, a previous value is used. 
    """

    #Get Prompt time and ToF Conversion
    if (np.shape(param)[0]>2): 
        t_prompt = param[0]
        A = param[1:]
    elif (np.shape(param)[0] == 2):
        t_prompt = param[0]
        A = np.array([0,param[1]]) #bug here? changed param[0] to param[1]
    # elif (np.shape(param)[0] == 1):
    #     t_prompt = param[0]
    #     A = np.array([0,12.43])
    else:
        raise ValueError("param must have 2 or more elements for MRCO") 


    #Convert time to energy
    t0 = t_prompt#-6.67133E-3 # %t0=prompt time + light travel time to detector
    t = (tof-t0); #Adjust for prompt time and convert to ns
    x = 1/t**2;

    Eng = 0;
    for i in np.arange(0,np.shape(A)[0],1):
        Eng = Eng + A[i] * x**i;
    Eng[tof<=t_prompt]=0;

    #Make Linear Energy axis
    Emin=Espec[0] 
    Emax=Espec[1]
    nbins=Espec[2]
    Estep = (Emax-Emin) / nbins;
    Energy = np.arange(Emin,Emax,Estep)

##################################################
# Previous implementation, replaced 20210906
#     #Overlap Matrix
#     OM = np.zeros( (np.shape(Energy)[0], np.shape(Eng)[0]) );

#     for ind1 in np.arange(0,np.shape(Energy)[0]-1): # 1:numel(Energy)-1
#         for ind2 in np.arange(0,np.shape(Eng)[0]-1):  # 1:numel(Eng)-1

#             dE2 = Eng[ind2] - Eng[ind2+1]
#             dE = np.min([Energy[ind1+1], Eng[ind2]]) - np.max([Energy[ind1], Eng[ind2+1]])

#             if dE > 0:
#                 OM[ind1, ind2] = dE / dE2 
##################################################

##################################################
# New implementation, added 20210906, vectorized
    #Overlap Matrix
    dE2 = Eng[:-1] - Eng[1:]
    dE = np.minimum(Energy[1:,None], Eng[None,:-1]) - np.maximum(Energy[:-1,None], Eng[None,1:])

    dE[dE <= 0] = 0

    OM = dE / dE2[None,:]
    OM[np.isnan(OM)] = 0 # added because calc_overlap(xs_hist, [1.9e-1, (0.5 * 9.11 * 2.09**2 / 1.60)], [0,500,1000]
    # was producing nans
    
    OM = np.pad(OM, ((0,1), (0,1)))                
##################################################

    Energy = Energy + Estep/2
    return OM, Eng, Energy

def T2E (tcounts,OM,Eng,Energy):
    """
    [Energy, Counts, E(tof)]=T2E(tof,tcounts,[t_prompt,A],[Emin,Emax,nbins])
    tof is the list of time of flight bins. 
    tcounts is the histogram of time bins.
    tof and t_prompt must be in same units.  
    A is the conversion from time units to energy units 
    E(tof) = A(1) + A(2)/(tof-t_prompt)^2 + A(3)/(tof-t_prompt)^4 + ...
    if A is not given, a previous value is used. 
    """
    #Convert ToF to Energy.
    if (np.ndim(tcounts)>1):
        # this used to check for how the tcounts array dimensions were ordered. Removing 
        # the check and relying on np.dot() to break if it's wrong, because
        # it's annoying to pass the tof array to T2E()
        
        # if (np.shape(tof)[0] == np.shape(tcounts)[0]):
        #     Counts = np.zeros( (np.shape(tcounts)[1], np.shape(Energy)[0]) )
        #     for ind in np.arange(0,np.shape(tcounts)[1]):
        #         Counts[ind, :] = np.dot(OM , np.roll(tcounts[:,ind],-1) )

#         elif (np.shape(tof)[0] == np.shape(tcounts)[1]):

        Counts = np.zeros( (np.shape(tcounts)[0], np.shape(Energy)[0]) )
        for ind in np.arange(0,np.shape(tcounts)[0]):
            Counts[ind, :] = np.dot(OM, np.roll(np.transpose(tcounts[ind,:]),-1) )
            
#         else:
#             Counts = 0;
    else:
        Counts = np.dot(OM , np.roll(tcounts,-1) )

    return Counts

def make_T2E_coeff(v_ret,t0=1.9084660693575154e-01, alpha_path = '/sdf/home/j/johntw/MRCO_calibration_data.h5'):
    with h5py.File(alpha_path) as f:
        alphas = np.array(f["tof_angs"]["0"]["alphas"]) #All the angles are the same, so I picked tof 0 to access.
        v_rs = np.array(f["tof_angs"]["0"]["v_r"])
    interp_func = scipy.interpolate.interp1d(v_rs, alphas, axis=0)
    alpha = interp_func(v_ret)
    return [t0,alpha[1]]
