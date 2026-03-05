  # and now putting James's code from here: ~/tmolw8819/results/jpc/Time2Energy.py so I can play with it a little
import numpy as np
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

    import numpy as np

    #Get Prompt time and ToF Conversion
    if (np.shape(param)[0]>2): 
        t_prompt = param[0]
        A = param[1:]
    elif (np.shape(param)[0] == 2):
        t_prompt = param[0]
        A = np.array([0,param[1]]) #bug here? changed param[0] to param[1]
    elif (np.shape(param)[0] == 1):
        t_prompt = param[0]
        A = np.array([0,12.43])
    else:
        t_prompt = 0
        A = np.array([0,12.43])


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


def make_T2E_coeff(ret, t0=1.9084660693575154e-01):
    coeff_mat = np.array([[-0.04214, -0.081895, 0.0020104, -2.0423e-05, 1.0489e-07, -2.8749e-10, 4.0119e-13, -2.2397e-16],
                      [11.707, -0.022102, 0.0001067, -2.4797e-07,1.9946e-10,0,0,0],
                      [-0.014009, -0.00020018, 1.8492e-05, -1.3306e-07,3.3689e-10,-2.8231e-13,0,0],
                      [0.00048195, 2.0962e-05, -7.3097e-07,4.9333e-09,-1.2199e-11,1.0086e-14,0,0],
                      [-5.4731e-06, -2.5076e-07, 7.5196e-09,-4.9729e-11,1.2178e-13,-1.0006e-16,0,0]])

    A_coeff = [t0]
    for i in range(coeff_mat.shape[0]):
        A_coeff.append(np.polyval(coeff_mat[i,::-1], ret))
    return A_coeff
